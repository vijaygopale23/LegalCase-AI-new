import { createContext, useContext, type ReactNode } from 'react'
import { motion, stagger, useReducedMotion, type Variants } from 'motion/react'

type WrapperProps = {
  children: ReactNode
  className?: string
}

const StaggerContext = createContext(false)

function Entrance({ children, className, offset }: WrapperProps & { offset: number }) {
  const grouped = useContext(StaggerContext)
  const reduceMotion = useReducedMotion()
  const variants: Variants = {
    hidden: { opacity: reduceMotion ? 1 : 0, y: reduceMotion ? 0 : offset },
    visible: {
      opacity: 1,
      y: 0,
      transition: { duration: reduceMotion ? 0 : 0.3, ease: 'easeOut' },
    },
  }

  return (
    <motion.div
      className={className}
      variants={variants}
      initial={reduceMotion ? false : grouped ? undefined : 'hidden'}
      animate={grouped ? undefined : 'visible'}
    >
      {children}
    </motion.div>
  )
}

export function FadeIn(props: WrapperProps) {
  return <Entrance {...props} offset={0} />
}

export function SlideUp(props: WrapperProps) {
  return <Entrance {...props} offset={16} />
}

export function StaggerContainer({ children, className }: WrapperProps) {
  const reduceMotion = useReducedMotion()
  const variants: Variants = {
    hidden: {},
    visible: { transition: { delayChildren: reduceMotion ? 0 : stagger(0.08) } },
  }

  return (
    <StaggerContext.Provider value={true}>
      <motion.div
        className={className}
        variants={variants}
        initial={reduceMotion ? false : 'hidden'}
        animate="visible"
      >
        {children}
      </motion.div>
    </StaggerContext.Provider>
  )
}
